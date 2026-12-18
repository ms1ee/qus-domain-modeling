"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re

from .base import BaseBattle

ROWS = 10
COLUMNS = 9
COLUMN_LETTERS = "abcdefghi"
NOTATION_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
PIECE_KINDS = "KAEHRCP"
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_CROSSING_BONUS = 15
MATE_SCORE = 100000
BACK_RANK_LAYOUT = "RHEAKAEHR"
RIVER_LINE = "  楚 河        汉 界"
LOSS_THRESHOLD = 50


def is_red(piece):
    return piece is not None and piece.isupper()


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, red):
    return row <= 4 if red else row >= 5


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLUMNS):
            if grid[r][c] == target:
                return r, c
    return None


def _between_count(grid, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same line, or None if not aligned."""
    if fr == tr:
        low, high = sorted((fc, tc))
        return sum(1 for c in range(low + 1, high) if grid[fr][c] is not None)
    if fc == tc:
        low, high = sorted((fr, tr))
        return sum(1 for r in range(low + 1, high) if grid[r][fc] is not None)
    return None


def _geometry_ok(grid, fr, fc, tr, tc, piece):
    """Movement rule for each of the 7 piece kinds (ignores self-check)."""
    kind = piece.upper()
    red = is_red(piece)
    dr = tr - fr
    dc = tc - fc
    adr = abs(dr)
    adc = abs(dc)
    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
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
        return _between_count(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = _between_count(grid, fr, fc, tr, tc)
        if between is None:
            return False
        if grid[tr][tc] is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        return crossed_river(fr, red) and dr == 0 and adc == 1
    return False


def in_check(grid, red):
    """True if the king of `red` side is attacked (including the flying-general rule)."""
    king = find_king(grid, red)
    if king is None:
        return False
    kr, kc = king
    enemy_king = find_king(grid, not red)
    if enemy_king is not None and enemy_king[1] == kc:
        if _between_count(grid, enemy_king[0], enemy_king[1], kr, kc) == 0:
            return True
    for r in range(ROWS):
        for c in range(COLUMNS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) != red and _geometry_ok(grid, r, c, kr, kc, piece):
                return True
    return False


def evaluate_position(grid, red):
    """Material plus soldier advancement, from the perspective of `red`."""
    score = 0
    for row in range(ROWS):
        for col in range(COLUMNS):
            piece = grid[row][col]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(row, is_red(piece)):
                value += SOLDIER_CROSSING_BONUS
            score += value if is_red(piece) == red else -value
    return score


class XiangqiBoard:
    """9x10 Xiangqi board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank."""

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        for col, kind in enumerate(BACK_RANK_LAYOUT):
            self.grid[9][col] = kind
            self.grid[0][col] = kind.lower()
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        """Place a piece code (uppercase Red, lowercase Black); None or '' clears the cell."""
        if piece is None or piece == "":
            self.grid[row][col] = None
            return
        if not (isinstance(piece, str) and len(piece) == 1 and piece.upper() in PIECE_KINDS):
            raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        separator = {"compact": "", "expanded": "  "}.get(style, " ")
        header = "  " + separator.join(COLUMN_LETTERS)
        lines = [header]
        for r in range(ROWS):
            cells = separator.join(self.grid[r][c] or "." for c in range(COLUMNS))
            lines.append(f"{9 - r} {cells}")
            if r == 4:
                lines.append(RIVER_LINE)
            elif style == "expanded" and r < ROWS - 1:
                lines.append("")
        lines.append(header)
        lines.append("大写=红方  小写=黑方  K/k帅将 A仕 E相 H马 R车 C炮 P兵")
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    """Chinese Chess battle. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager, "xiangqi")
        self.board = XiangqiBoard()

    # ------------------------------------------------------ notation
    def _parse_notation(self, text):
        """Parse 'b2e2' (column a-i, rank 0-9 counted from Red's side) into (fr, fc, tr, tc)."""
        if not isinstance(text, str):
            return None
        cleaned = re.sub(r"[\s\-]", "", text.lower())
        match = NOTATION_PATTERN.match(cleaned)
        if not match:
            return None
        fr = 9 - int(match.group(2))
        fc = COLUMN_LETTERS.index(match.group(1))
        tr = 9 - int(match.group(4))
        tc = COLUMN_LETTERS.index(match.group(3))
        return fr, fc, tr, tc

    def _format_notation(self, fr, fc, tr, tc):
        return f"{COLUMN_LETTERS[fc]}{9 - fr}{COLUMN_LETTERS[tc]}{9 - tr}"

    # ------------------------------------------------------- rules
    def _is_valid_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        if not all(0 <= v < ROWS for v in (fr, tr)) or not all(0 <= v < COLUMNS for v in (fc, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        if target is not None and is_red(target) == is_red(piece):
            return False
        if not _geometry_ok(grid, fr, fc, tr, tc, piece):
            return False
        red = is_red(piece)
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            exposed = in_check(grid, red)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = target
        return not exposed

    def legal_moves(self, red):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLUMNS):
                piece = grid[fr][fc]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLUMNS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _make_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _unmake_raw(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    # ------------------------------------------------------ search
    def _minimax(self, depth, side_red, root_red, alpha, beta):
        if depth == 0:
            return evaluate_position(self.board.grid, root_red)
        moves = self.legal_moves(side_red)
        if not moves:
            return -MATE_SCORE if side_red == root_red else MATE_SCORE
        maximizing = side_red == root_red
        best = float("-inf") if maximizing else float("inf")
        for fr, fc, tr, tc in moves:
            piece, captured = self._make_raw(fr, fc, tr, tc)
            try:
                value = self._minimax(depth - 1, not side_red, root_red, alpha, beta)
            finally:
                self._unmake_raw(fr, fc, tr, tc, piece, captured)
            if maximizing:
                best = max(best, value)
                alpha = max(alpha, best)
            else:
                best = min(best, value)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def get_tip(self, depth=2):
        """Minimax tip for the side to move (tip only, never plays automatically)."""
        red = self.current_index == 0
        moves = self.legal_moves(red)
        if not moves:
            return "当前没有合法走法。"
        best_move = None
        best_score = float("-inf")
        for fr, fc, tr, tc in moves:
            piece, captured = self._make_raw(fr, fc, tr, tc)
            try:
                score = self._minimax(depth - 1, not red, red, float("-inf"), float("inf"))
            finally:
                self._unmake_raw(fr, fc, tr, tc, piece, captured)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        return f"提示走法：{self._format_notation(*best_move)}（minimax 评估 {best_score}）"

    def _best_immediate_score(self, red):
        best = None
        for fr, fc, tr, tc in self.legal_moves(red):
            piece, captured = self._make_raw(fr, fc, tr, tc)
            score = evaluate_position(self.board.grid, red)
            self._unmake_raw(fr, fc, tr, tc, piece, captured)
            if best is None or score > best:
                best = score
        return best if best is not None else evaluate_position(self.board.grid, red)

    def review_recent_moves(self, count=10):
        """Review the last `count` moves with a minimax-based evaluation drop."""
        if not self.history:
            return ["暂无走法可复盘。"]
        total = min(count, len(self.history))
        can_undo = self._can_undo
        popped = [self._pop_last() for _ in range(total)]
        base_number = len(self.moves)
        feedback = []
        for offset, (notation, _) in enumerate(reversed(popped)):
            red = self.current_index == 0
            before = self._best_immediate_score(red)
            self.apply_move(notation)
            after = evaluate_position(self.board.grid, red)
            loss = before - after
            if loss <= 0:
                label = "最佳"
            elif loss < LOSS_THRESHOLD:
                label = "可接受"
            else:
                label = "失误"
            feedback.append(f"第{base_number + offset + 1}手 {notation}: {label}（评估损失 {max(0, loss)}）")
        self._can_undo = can_undo
        return feedback

    # ------------------------------------------------------- hooks
    def render(self):
        return self.board.render(self._style())

    def side_label(self, index):
        return "红方(大写)" if index == 0 else "黑方(小写)"

    def _try_move(self, notation):
        parsed = self._parse_notation(notation)
        if parsed is None:
            return None
        fr, fc, tr, tc = parsed
        red = self.current_index == 0
        piece = self.board.grid[fr][fc]
        if piece is None or is_red(piece) != red:
            return None
        if not self._is_valid_move(fr, fc, tr, tc):
            return None
        captured = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = piece
        self.board.grid[fr][fc] = None
        return self._format_notation(fr, fc, tr, tc), (fr, fc, tr, tc, piece, captured)

    def _restore(self, info):
        fr, fc, tr, tc, piece, captured = info
        self.board.grid[fr][fc] = piece
        self.board.grid[tr][tc] = captured

    def _after_move(self, mover, info):
        _, _, _, _, _, captured = info
        if captured is not None and captured.upper() == "K":
            self.winner_index = mover
            self.victory_result = "capture_king"
            self.game_over = True
            return
        opponent_red = self.current_index == 0
        if not self.legal_moves(opponent_red):
            checked = in_check(self.board.grid, opponent_red)
            self.winner_index = mover
            self.victory_result = "checkmate" if checked else "stalemate"
            self.game_over = True

    def invalid_input_message(self, command):
        if self._parse_notation(command) is None:
            return "走法格式错误，应为如 b2e2 的形式（列 a-i，行 0-9，见棋盘坐标）。"
        return "该走法不合法（棋子不属于你、违反走子规则或会导致己方被将）。"

    def _extra_command(self, lower, output_func):
        if lower in ("tip", "t", "hint"):
            output_func(self.get_tip())
            return True
        if lower in ("review", "r"):
            for line in self.review_recent_moves(10):
                output_func(line)
            return True
        return False

    def help_text(self):
        return ("走法：输入如 b2e2（列 a-i，行 0-9）；tip 获取 minimax 提示；"
                "review 复盘最近 10 手；undo 悔棋一步；forfeit 认输；exit 暂存返回菜单。")
