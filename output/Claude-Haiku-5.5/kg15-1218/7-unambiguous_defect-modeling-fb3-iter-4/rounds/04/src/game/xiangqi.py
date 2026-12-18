"""Chinese Chess (Xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
FILES = "abcdefghi"
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
ENDGAME_PIECE_LIMIT = 10
CELL_SPACING = {"compact": 1, "standard": 2, "expanded": 3}


def is_red(piece):
    return piece.isupper()


def _in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same line, or -1 if not aligned."""
    if fr == tr:
        step = 1 if tc > fc else -1
        return sum(1 for c in range(fc + step, tc, step) if grid[fr][c] is not None)
    if fc == tc:
        step = 1 if tr > fr else -1
        return sum(1 for r in range(fr + step, tr, step) if grid[r][fc] is not None)
    return -1


def _pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule of each of the seven piece types (king-face and check not considered)."""
    if not (_in_board(fr, fc) and _in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False
    dr, dc = tr - fr, tc - fc
    if dr == 0 and dc == 0:
        return False
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, red) and adr + adc == 1

    if kind == "A":
        return _in_palace(tr, tc, red) and adr == 1 and adc == 1

    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if red:
            if tr < 5:
                return False
        elif tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None

    if kind == "H":
        if (adr, adc) == (2, 1):
            leg_r, leg_c = fr + dr // 2, fc
        elif (adr, adc) == (1, 2):
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None

    if kind == "R":
        return (dr == 0 or dc == 0) and _count_between(grid, fr, fc, tr, tc) == 0

    if kind == "C":
        if not (dr == 0 or dc == 0):
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1

    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return dr == 0 and adc == 1 and crossed

    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return (r, c)
    return None


def _kings_face(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def _is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) == by_red and _pseudo_legal(grid, r, c, row, col):
                return True
    return False


def _in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return True
    if _kings_face(grid):
        return True
    return _is_attacked(grid, king[0], king[1], not red)


def _is_legal(grid, fr, fc, tr, tc):
    if not _pseudo_legal(grid, fr, fc, tr, tc):
        return False
    mover = grid[fr][fc]
    captured = grid[tr][tc]
    grid[tr][tc] = mover
    grid[fr][fc] = None
    try:
        return not _in_check(grid, is_red(mover))
    finally:
        grid[fr][fc] = mover
        grid[tr][tc] = captured


def _legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if _is_legal(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def _evaluate(grid):
    """Material evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for line in grid:
        for piece in line:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if is_red(piece) else -value
    return score


def _minimax(grid, depth, red_to_move):
    if depth == 0:
        return _evaluate(grid)
    moves = _legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    best = None
    for fr, fc, tr, tc in moves:
        mover = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = mover
        grid[fr][fc] = None
        try:
            score = _minimax(grid, depth - 1, not red_to_move)
        finally:
            grid[fr][fc] = mover
            grid[tr][tc] = captured
        if best is None or (red_to_move and score > best) or (not red_to_move and score < best):
            best = score
    return best


def _notation(fr, fc, tr, tc):
    return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for c, piece in enumerate(back):
            self.grid[9][c] = piece
            self.grid[0][c] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        self.grid[row][col] = piece

    def render(self, style="standard"):
        spacing = " " * CELL_SPACING.get(style, 2)
        lines = ["   Black (lowercase)", "   " + spacing.join(FILES)]
        for r in range(ROWS):
            cells = [self.grid[r][c] or "+" for c in range(COLS)]
            lines.append(f"{r:>2} " + spacing.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~ 楚 河 ~~~~~~~~~~~~ 汉 界 ~~~~~~~")
        lines.append("   Red (uppercase)")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def render(self):
        return self.board.render(self._display_style())

    @staticmethod
    def _parse_move(text):
        """Parse a move such as 'h2e2' into (from_row, from_col, to_row, to_col), or None."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text.strip())
        if match is None:
            return None
        fc = FILES.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILES.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Rule check: piece movement, blocking, capturing, and no self-check / king facing."""
        return _is_legal(self.board.grid, from_row, from_col, to_row, to_col)

    def _is_own_piece(self, row, col):
        if not _in_board(row, col):
            return False
        piece = self.board.grid[row][col]
        return piece is not None and is_red(piece) == (self.current_side == 0)

    def in_endgame(self):
        """Tips are only offered in the endgame window (no more than 10 non-general pieces left)."""
        count = sum(1 for line in self.board.grid for p in line if p is not None and p.upper() != "K")
        return count <= ENDGAME_PIECE_LIMIT

    def get_tip(self):
        """Two-ply minimax suggestion, only available in the endgame window."""
        if not self.in_endgame():
            return "残局提示仅在残局阶段开放（场上非将帅棋子不超过10枚）。"
        grid = self.board.grid
        red = self.current_side == 0
        moves = _legal_moves(grid, red)
        if not moves:
            return "当前无合法走法。"
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            mover = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = mover
            grid[fr][fc] = None
            try:
                score = _minimax(grid, 1, not red)
            finally:
                grid[fr][fc] = mover
                grid[tr][tc] = captured
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        return f"提示：建议走 {_notation(*best_move)}（两步搜索评估 {best_score}）"

    def _do_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.move_notations.append(_notation(fr, fc, tr, tc))
        self.last_move = (fr, fc, tr, tc, captured)
        self.current_side = 1 - self.current_side
        return captured

    def _revert_last_move(self):
        fr, fc, tr, tc, captured = self.last_move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured
        self.current_side = 1 - self.current_side
        return self.move_notations.pop()

    def replay_moves(self, notations):
        for text in notations:
            move = self._parse_move(text)
            if move is None or not self._is_own_piece(move[0], move[1]) or not self._is_valid_move(*move):
                raise ValueError(f"无效的历史走法: {text}")
            self._do_move(*move)

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        while not self.finished:
            print(self.render())
            if self.message:
                print(self.message)
                self.message = ""
            player = self.current_player()
            side_name = "红方" if self.current_side == 0 else "黑方"
            try:
                text = input(f"[{player.name} 执{side_name}] 走法(如h2e2) / u悔棋 / q认输 / s暂停 / tip提示: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            command = text.lower()
            if command == "s":
                self.suspend()
                return "suspended"
            if command == "q":
                self.forfeit()
                continue
            if command == "u":
                self.undo()
                continue
            if command == "tip":
                self.message = self.get_tip()
                continue
            move = self._parse_move(text)
            if move is None:
                self.message = "走法格式错误，请输入如 h2e2 的走法（列a-i，行0-9）。"
                continue
            fr, fc, tr, tc = move
            if not self._is_own_piece(fr, fc):
                self.message = "起点没有当前行棋方的棋子。"
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                self.message = "该走法不符合象棋规则（或会导致己方被将军 / 将帅照面）。"
                continue
            captured = self._do_move(fr, fc, tr, tc)
            self.cache.record_move(self.move_notations)
            red_to_move = self.current_side == 0
            if captured is not None and captured.upper() == "K":
                self.finish(player, "king_captured")
            elif not _legal_moves(self.board.grid, red_to_move):
                self.finish(player, "stalemate: opponent has no legal move")
            elif _in_check(self.board.grid, red_to_move):
                self.message = "将军！"
        print(self.render())
        print(self.result_text())
        return "finished"
