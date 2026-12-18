"""Chinese Chess (Xiangqi) battle module."""

import re

from game.base import BaseBattle

ROWS = 10
COLS = 9
COLUMN_LABELS = "ABCDEFGHI"
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 460, "H": 400, "A": 200, "E": 200, "P": 100}
MATE_SCORE = 1000000
MOVE_PATTERN = re.compile(
    r"^\s*([A-Ia-i])\s*([0-9])\s*[-\s]?\s*([A-Ia-i])\s*([0-9])\s*$"
)
INITIAL_LAYOUT = {
    0: "rheakaehr",
    2: ".c.....c.",
    3: "p.p.p.p.p",
    6: "P.P.P.P.P",
    7: ".C.....C.",
    9: "RHEAKAEHR",
}


def _is_red(piece):
    return piece.isupper()


def _in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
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
    else:
        return -1
    return count


def _pattern_ok(grid, fr, fc, tr, tc):
    """Movement geometry of the piece at (fr, fc) to (tr, tc); ignores own-side occupancy."""
    piece = grid[fr][fc]
    if piece is None:
        return False
    red = _is_red(piece)
    kind = piece.upper()
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    if (dr, dc) == (0, 0):
        return False

    if kind == "K":
        return _in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or (not red and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None
    if kind == "R":
        count = _count_between(grid, fr, fc, tr, tc)
        return count == 0
    if kind == "C":
        count = _count_between(grid, fr, fc, tr, tc)
        if count < 0:
            return False
        target_occupied = grid[tr][tc] is not None
        return count == (1 if target_occupied else 0)
    if kind == "P":
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if red else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def _find_piece(grid, symbol):
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_piece(grid, "K")
    black_king = _find_piece(grid, "k")
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


class XiangqiBoard:
    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, layout in INITIAL_LAYOUT.items():
            for col, ch in enumerate(layout):
                self.grid[row][col] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """Place a piece code (uppercase Red, lowercase Black); None clears the cell."""
        if not self.in_bounds(row, col):
            raise ValueError("position outside the board")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"unknown xiangqi piece: {piece!r}")
        previous = self.grid[row][col]
        self.grid[row][col] = piece
        return previous

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(f"{c} " for c in COLUMN_LABELS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                cells.append(PIECE_NAMES[piece] if piece else "· ")
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~~~ 楚 河      汉 界 ~~~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.last_warnings = []

    # ------------------------------------------------------------------
    # rules
    # ------------------------------------------------------------------
    def side_label(self, index):
        return "Red" if index == 0 else "Black"

    def _coordinate(self, fr, fc, tr, tc):
        return f"{COLUMN_LABELS[fc]}{fr}-{COLUMN_LABELS[tc]}{tr}"

    def _parse_move_text(self, text):
        match = MOVE_PATTERN.match(text or "")
        if not match:
            return None
        fc = COLUMN_LABELS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COLUMN_LABELS.index(match.group(3).upper())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _side_in_danger(self, grid, red):
        """True if the king of `red` is attacked (including flying generals)."""
        king = "K" if red else "k"
        king_pos = _find_piece(grid, king)
        if king_pos is None:
            return False
        if _kings_face(grid):
            return True
        kr, kc = king_pos
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece and _is_red(piece) != red and _pattern_ok(grid, r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and _is_red(target) == _is_red(piece):
            return False
        if not _pattern_ok(grid, from_row, from_col, to_row, to_col):
            return False
        # Simulate and reject moves that leave own king exposed.
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            exposed = self._side_in_danger(grid, _is_red(piece))
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target
        return not exposed

    def _iter_moves(self, red):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or _is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            yield (r, c, tr, tc)

    def _has_legal_moves(self, red):
        for _ in self._iter_moves(red):
            return True
        return False

    def _perform(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        return {"from": (fr, fc), "to": (tr, tc), "piece": piece, "captured": captured}

    def _apply_move_silently(self, coordinate):
        parsed = self._parse_move_text(coordinate)
        if parsed is None:
            return None
        fr, fc, tr, tc = parsed
        if not self._is_valid_move(fr, fc, tr, tc):
            return None
        piece = self.board.get_piece(fr, fc)
        if _is_red(piece) != (self.current_index() == 0):
            return None
        return self._perform(fr, fc, tr, tc)

    def _revert_move(self, entry):
        undo = entry["undo"]
        fr, fc = undo["from"]
        tr, tc = undo["to"]
        self.board.place_piece(tr, tc, undo["captured"])
        self.board.place_piece(fr, fc, undo["piece"])

    def play_move(self, from_row, from_col, to_row, to_col):
        if self.finished or not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        piece = self.board.get_piece(from_row, from_col)
        mover_index = self.current_index()
        if _is_red(piece) != (mover_index == 0):
            return False
        undo_info = self._perform(from_row, from_col, to_row, to_col)
        self._record_move(self._coordinate(from_row, from_col, to_row, to_col), undo_info)
        self.last_warnings = []

        opponent_red = self.current_index() == 0
        grid = self.board.grid
        if _find_piece(grid, "K" if opponent_red else "k") is None:
            self._finish(mover_index, f"{self.player_for_index(mover_index).name} 吃将获胜！")
            return True
        if not self._has_legal_moves(opponent_red):
            self._finish(
                mover_index,
                f"{self.player_for_index(1 - mover_index).name} 无合法着法"
                f"（将死/困毙），{self.player_for_index(mover_index).name} 获胜！",
            )
            return True
        if self._side_in_danger(grid, opponent_red):
            self.last_warnings.append("将军！")
        return True

    # ------------------------------------------------------------------
    # evaluation and tips (minimax, depth-limited)
    # ------------------------------------------------------------------
    def evaluate(self):
        """Material evaluation: positive favours Red."""
        score = 0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                score += value if _is_red(piece) else -value
        return score

    def _make(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece, captured = grid[fr][fc], grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _unmake(self, move, undo):
        fr, fc, tr, tc = move
        piece, captured = undo
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _minimax(self, depth, red_turn, alpha, beta):
        moves = list(self._iter_moves(red_turn))
        if not moves:
            return -MATE_SCORE if red_turn else MATE_SCORE
        if depth == 0:
            return self.evaluate()
        if red_turn:
            best = -MATE_SCORE * 2
            for move in moves:
                undo = self._make(move)
                value = self._minimax(depth - 1, False, alpha, beta)
                self._unmake(move, undo)
                best = max(best, value)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = MATE_SCORE * 2
        for move in moves:
            undo = self._make(move)
            value = self._minimax(depth - 1, True, alpha, beta)
            self._unmake(move, undo)
            best = min(best, value)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def get_tip(self, depth=2):
        """Suggest the best move for the side to move using minimax (tips only)."""
        if self.finished:
            return None
        red = self.current_index() == 0
        moves = list(self._iter_moves(red))
        if not moves:
            return None
        best_move, best_value = None, None
        for move in moves:
            undo = self._make(move)
            value = self._minimax(depth - 1, not red, -MATE_SCORE * 2, MATE_SCORE * 2)
            self._unmake(move, undo)
            if best_value is None or (red and value > best_value) or (not red and value < best_value):
                best_move, best_value = move, value
        fr, fc, tr, tc = best_move
        return f"{self._coordinate(fr, fc, tr, tc)}（评估 {best_value}）"

    # ------------------------------------------------------------------
    # interaction
    # ------------------------------------------------------------------
    def _print_help(self):
        print("命令: 走子如 'B2 E2' 或 'B2-E2' | u 撤销上一步 | f 认输 | t 提示 | s 保存退出 | h 帮助")
        print("说明: 列 A-I，行 0-9（0 为黑方底线，9 为红方底线）；红方先行。")

    def _print_status(self):
        print()
        print(self.board.render(self.display_style))
        side = "红方" if self.current_index() == 0 else "黑方"
        print(f"第 {len(self.history) + 1} 手，轮到 {self.current_player().name}（{side}）")
        self._print_recent_moves()

    def run(self):
        self.start()
        self._print_help()
        while not self.finished and not self.saved:
            self._print_status()
            text = self._read_input("请输入走法或命令: ")
            command = text.lower()
            if not command:
                continue
            if command in ("s", "save"):
                self.save_and_exit()
                print("对局已保存，可通过“继续对局”恢复。")
                break
            if command in ("u", "undo"):
                print("已撤销上一步。" if self.undo() else "当前无法撤销。")
                continue
            if command in ("f", "forfeit", "resign"):
                self.forfeit()
                continue
            if command in ("h", "help", "?"):
                self._print_help()
                continue
            if command in ("t", "tip"):
                tip = self.get_tip()
                print(f"提示: 建议走 {tip}" if tip else "当前没有可用提示。")
                continue
            parsed = self._parse_move_text(text)
            if parsed is None:
                print("走法格式错误，请输入如 'B2 E2' 的形式（列 A-I，行 0-9）。")
                continue
            fr, fc, tr, tc = parsed
            if not self._is_valid_move(fr, fc, tr, tc):
                print("不合法的走法（不符合棋子走法、被阻挡或会使己方将帅被攻击）。")
                continue
            if not self.play_move(fr, fc, tr, tc):
                print("这不是你的棋子，请走当前执方的棋子。")
                continue
            for warning in self.last_warnings:
                print(warning)
        if self.finished:
            print(self.result_text)
            return "finished"
        return "saved"
