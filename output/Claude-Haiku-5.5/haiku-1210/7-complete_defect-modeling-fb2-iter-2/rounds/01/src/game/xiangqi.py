"""Chinese Chess (Xiangqi) battle module with a full movement rule engine."""

import re

from game.base import BattleBase

ROWS = 10
COLS = 9
FILES = "abcdefghi"
NOTATION_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
CELL_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
TIP_DEPTH = 2
INITIAL_LAYOUT = [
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
]


# ----- rule engine helpers (operate on a 10x9 grid) ---------------------------
def _is_red(piece):
    return piece is not None and piece.isupper()


def _inbounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(red, row, col):
    if not 3 <= col <= 5:
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        for c in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][c] is not None:
                count += 1
    elif fc == tc:
        for r in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[r][fc] is not None:
                count += 1
    return count


def _piece_can_move(grid, fr, fc, tr, tc):
    """Movement shape rule for the piece at (fr, fc); ignores the target's own-colour check."""
    piece = grid[fr][fc]
    if piece is None or (fr, fc) == (tr, tc):
        return False
    red = piece.isupper()
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    if kind == "K":
        return _in_palace(red, fr, fc) and _in_palace(red, tr, tc) and adr + adc == 1
    if kind == "A":
        return (_in_palace(red, fr, fc) and _in_palace(red, tr, tc)
                and adr == 1 and adc == 1)
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or (not red and tr > 4):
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
    if kind in ("R", "C"):
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        target = grid[tr][tc]
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def _find_general(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def _generals_face(grid):
    red_pos = _find_general(grid, True)
    black_pos = _find_general(grid, False)
    if red_pos is None or black_pos is None:
        return False
    if red_pos[1] != black_pos[1]:
        return False
    return _count_between(grid, red_pos[0], red_pos[1], black_pos[0], black_pos[1]) == 0


def _is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and _is_red(piece) == by_red:
                if _piece_can_move(grid, r, c, row, col):
                    return True
    return False


def _in_check(grid, red):
    pos = _find_general(grid, red)
    if pos is None:
        return False
    return _is_attacked(grid, pos[0], pos[1], not red)


def _legal_move(grid, fr, fc, tr, tc):
    """Full legality: shape rule, own-piece capture ban, and no self-check / flying generals."""
    if not (_inbounds(fr, fc) and _inbounds(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if target is not None and _is_red(target) == _is_red(piece):
        return False
    if not _piece_can_move(grid, fr, fc, tr, tc):
        return False
    red = _is_red(piece)
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = piece
    new_grid[fr][fc] = None
    if _generals_face(new_grid):
        return False
    return not _in_check(new_grid, red)


def generate_legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or _is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def _apply_copy(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def evaluate(grid):
    """Material + simple positional evaluation from Red's point of view."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                if piece.isupper() and r <= 4:
                    value += 10
                elif piece.islower() and r >= 5:
                    value += 10
            score += value if piece.isupper() else -value
    return score


def minimax(grid, red_to_move, depth):
    """Plain minimax search used only for advisory tips."""
    if depth == 0:
        return evaluate(grid)
    moves = generate_legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    if red_to_move:
        best = float("-inf")
        for move in moves:
            best = max(best, minimax(_apply_copy(grid, move), False, depth - 1))
    else:
        best = float("inf")
        for move in moves:
            best = min(best, minimax(_apply_copy(grid, move), True, depth - 1))
    return best


def choose_best_move(grid, red, depth=TIP_DEPTH):
    """Return ((fr, fc, tr, tc), score) for the advised move, or (None, None)."""
    moves = generate_legal_moves(grid, red)
    if not moves:
        return None, None
    best_move = None
    best_score = None
    for move in moves:
        score = minimax(_apply_copy(grid, move), not red, depth - 1)
        if best_score is None or (red and score > best_score) or (not red and score < best_score):
            best_move = move
            best_score = score
    return best_move, best_score


# ----- board and game ----------------------------------------------------------
class XiangqiBoard:
    def __init__(self, initial=True):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = CELL_SEPARATORS.get(style, " ")
        header = "   " + "".join(FILES[c].ljust(2) + sep for c in range(COLS)).rstrip()
        lines = [header]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append(PIECE_NAMES[piece] if piece else "+ ")
                cells[-1] += sep
            lines.append(f"{r:>2} " + "".join(cells).rstrip())
            if r == 4:
                lines.append("   " + "      楚 河          汉 界")
        return "\n".join(lines)


class XiangqiGame(BattleBase):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.last_move = None

    @property
    def current_is_red(self):
        return len(self.moves) % 2 == 0

    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        if not isinstance(text, str):
            return None
        cleaned = re.sub(r"[\s\-]", "", text).lower()
        match = NOTATION_PATTERN.match(cleaned)
        if not match:
            return None
        fc = FILES.index(match.group(1))
        fr = int(match.group(2))
        tc = FILES.index(match.group(3))
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return _legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.moves.append(self._notation(fr, fc, tr, tc))
        self.last_move = (fr, fc, tr, tc)
        return captured

    def _replay_notation(self, notation):
        move = self._parse_move(notation)
        if move is None:
            return False
        piece = self.board.grid[move[0]][move[1]]
        if piece is None or _is_red(piece) != self.current_is_red:
            return False
        if not self._is_valid_move(*move):
            return False
        self._apply(*move)
        return True

    @staticmethod
    def _side_text(red):
        return "红方" if red else "黑方"

    def _render(self):
        print(f"\n【中国象棋】红方(大写): {self.player1.name}  vs  "
              f"黑方(小写): {self.player2.name}  步数: {len(self.moves)}")
        print(self.board.render(self._display_style()))
        if self.last_move is not None:
            print(f"上一步: {self._notation(*self.last_move)}")

    @staticmethod
    def _print_help():
        print("操作说明: 输入走法如 b2e2（列a-i，行0-9，0为黑方底线）| "
              "t 提示 | f 认输 | s 保存并暂停 | h 帮助")

    def _show_tip(self, red):
        print("正在计算提示（极小极大搜索，仅供参考）...")
        move, score = choose_best_move(self.board.grid, red, TIP_DEPTH)
        if move is None:
            print("当前没有可行走法。")
            return
        print(f"提示: 建议走 {self._notation(*move)}，局面评估(红方视角)={score}")

    def _handle_forfeit(self, player):
        winner = self._opponent(player)
        self.log_operation("forfeit", f"{player.name} 认输")
        self._finish(winner, "forfeit")
        print(f"{player.name} 认输，{winner.name} 获胜。")

    def play(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        if self.game_id is None:
            self.start_new()
        self._print_help()
        try:
            while True:
                red = self.current_is_red
                player = self.current_player
                grid = self.board.grid
                self._render()
                if _in_check(grid, red):
                    print(f"【提示】{self._side_text(red)}正被将军！")
                try:
                    raw = input(f"[{player.name} · {self._side_text(red)}] 请走棋: ")
                except EOFError:
                    raw = "s"
                command = raw.strip().lower()
                if command in ("s", "q"):
                    self.recorder.flush()
                    print("对局已保存，可通过【继续对局】恢复。")
                    return "suspended"
                if command == "h":
                    self._print_help()
                    continue
                if command == "t":
                    self._show_tip(red)
                    continue
                if command == "f":
                    self._handle_forfeit(player)
                    return "finished"
                move = self._parse_move(raw)
                if move is None:
                    print("输入格式错误：请使用如 b2e2 的走法（列a-i，行0-9）。")
                    continue
                fr, fc, tr, tc = move
                piece = grid[fr][fc]
                if piece is None:
                    print("起点没有棋子，请重新输入。")
                    continue
                if _is_red(piece) != red:
                    print("这不是你的棋子，请重新输入。")
                    continue
                if not self._is_valid_move(fr, fc, tr, tc):
                    print("该走法不符合规则（或会导致己方被将军）。")
                    continue
                self._apply(fr, fc, tr, tc)
                self.recorder.record_move(self.moves[-1])
                opponent_red = not red
                if not generate_legal_moves(grid, opponent_red):
                    victory = "checkmate" if _in_check(grid, opponent_red) else "stalemate"
                    self._finish(player, victory)
                    self._render()
                    print(f"{player.name}({self._side_text(red)}) 获胜！")
                    return "finished"
                if _in_check(grid, opponent_red):
                    print("将军！")
        finally:
            if not self.finished and self.recorder is not None:
                self.recorder.flush()
