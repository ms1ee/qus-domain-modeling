"""Chinese chess (xiangqi) battle module on a 9x10 board with a rule engine,
special rules and a minimax-based tip system."""

from game.base import BattleSession

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
MATE_SCORE = 100000
INF = 10 ** 9
ENDGAME_TIP_THRESHOLD = 50
RIVER_STANDARD = "   楚  河" + " " * 6 + "汉  界"
RIVER_EXPANDED = "   ~~~~~ 楚  河 " + " " * 6 + " 汉  界 ~~~~~"


class XiangqiBoard:
    """10x9 grid. Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase pieces are Red, lowercase are Black, None is empty."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def setup_initial(self):
        back_rank = "rheakaehr"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"


class XiangqiGame(BattleSession):
    """Two-player xiangqi battle. Player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"
    PROMPT = "请输入走法(如 b2e2)或指令: "

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.setup_initial()
        self.turn_is_red = True
        self.current_player = player1
        self.history = []  # entries: (fr, fc, tr, tc, captured)

    # ----- basic helpers -----
    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(is_red, row, col):
        rows = range(7, 10) if is_red else range(0, 3)
        return row in rows and 3 <= col <= 5

    @staticmethod
    def _crossed_river(is_red, row):
        return row <= 4 if is_red else row >= 5

    def _player_for_side(self, is_red):
        return self.player1 if is_red else self.player2

    def _switch_turn(self):
        self.turn_is_red = not self.turn_is_red
        self.current_player = self._player_for_side(self.turn_is_red)

    @staticmethod
    def format_move(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    @staticmethod
    def parse_move(text):
        """Parse 'b2e2' into (from_row, from_col, to_row, to_col), or None."""
        if not isinstance(text, str):
            return None
        token = text.strip().lower()
        if len(token) != 4:
            return None
        if token[0] not in COL_LETTERS or token[2] not in COL_LETTERS:
            return None
        if token[1] not in "0123456789" or token[3] not in "0123456789":
            return None
        return int(token[1]), COL_LETTERS.index(token[0]), int(token[3]), COL_LETTERS.index(token[2])

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        if fr == tr and fc != tc:
            low, high = sorted((fc, tc))
            return sum(1 for c in range(low + 1, high) if grid[fr][c] is not None)
        if fc == tc and fr != tr:
            low, high = sorted((fr, tr))
            return sum(1 for r in range(low + 1, high) if grid[r][fc] is not None)
        return -1

    # ----- movement rule engine -----
    def _pattern_valid(self, fr, fc, tr, tc):
        """Movement rule for the piece at (fr, fc) reaching (tr, tc), ignoring checks."""
        grid = self.board.grid
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        is_red = piece.isupper()
        if target is not None and target.isupper() == is_red:
            return False

        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            # Flying general: kings facing each other on an open file.
            if target is not None and target.upper() == "K" and fc == tc:
                return self._count_between(fr, fc, tr, tc) == 0
            return adr + adc == 1 and self._in_palace(is_red, tr, tc)

        if kind == "A":
            return adr == 1 and adc == 1 and self._in_palace(is_red, tr, tc)

        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if is_red and tr < 5:
                return False
            if not is_red and tr > 4:
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None

        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg_row, leg_col = fr + dr // 2, fc
            else:
                leg_row, leg_col = fr, fc + dc // 2
            return grid[leg_row][leg_col] is None

        if kind == "R":
            return (dr == 0 or dc == 0) and self._count_between(fr, fc, tr, tc) == 0

        if kind == "C":
            between = self._count_between(fr, fc, tr, tc)
            if between < 0:
                return False
            if target is None:
                return between == 0
            return between == 1

        if kind == "P":
            forward = -1 if is_red else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and self._crossed_river(is_red, fr):
                return True
            return False

        return False

    def _find_king(self, is_red):
        symbol = "K" if is_red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == symbol:
                    return r, c
        return None

    def is_in_check(self, is_red):
        """True if the side's king is attacked (or missing)."""
        king = self._find_king(is_red)
        if king is None:
            return True
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece.isupper() == is_red:
                    continue
                if self._pattern_valid(r, c, kr, kc):
                    return True
        return False

    def _make(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _leaves_king_in_check(self, move, is_red):
        captured = self._make(*move)
        try:
            return self.is_in_check(is_red)
        finally:
            self._unmake(*move, captured)

    def _pseudo_moves(self, is_red):
        """All rule-conforming moves for one side, ignoring self-check."""
        grid = self.board.grid
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or piece.isupper() != is_red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._pattern_valid(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def legal_moves(self, is_red):
        return [m for m in self._pseudo_moves(is_red) if not self._leaves_king_in_check(m, is_red)]

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or piece.isupper() != self.turn_is_red:
            return False
        if not self._pattern_valid(from_row, from_col, to_row, to_col):
            return False
        return not self._leaves_king_in_check((from_row, from_col, to_row, to_col), self.turn_is_red)

    # ----- moves -----
    def make_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        mover = self.current_player
        text = self.format_move(from_row, from_col, to_row, to_col)
        captured = self._make(from_row, from_col, to_row, to_col)
        self.history.append((from_row, from_col, to_row, to_col, captured))
        self._record_move(text)
        self.undo_available = True
        self._switch_turn()
        message = f"{mover.name} 走子 {text}"
        if captured:
            message += f" 吃掉{PIECE_NAMES[captured]}"
        self._log(message)

        if captured and captured.upper() == "K":
            self._finish(mover)
            self.notice = "吃掉将帅，" + f"{mover.name} 获胜！"
            return True
        if not self.legal_moves(self.turn_is_red):
            reason = "将死" if self.is_in_check(self.turn_is_red) else "困毙(无子可动)"
            self._finish(mover)
            self.notice = f"{reason}！{mover.name} 获胜。"
            return True
        self.notice = message
        if self.is_in_check(self.turn_is_red):
            self.notice += "  【将军】"
        return True

    def _apply_text(self, text):
        move = self.parse_move(text)
        if move is None or not self._is_valid_move(*move):
            return False
        captured = self._make(*move)
        self.history.append((*move, captured))
        self._switch_turn()
        return True

    def _revert_last(self):
        fr, fc, tr, tc, captured = self.history.pop()
        self._unmake(fr, fc, tr, tc, captured)
        self._switch_turn()

    # ----- minimax tips -----
    def evaluate(self, root_is_red):
        """Material-based static evaluation from the perspective of root_is_red."""
        score = 0
        red_king = black_king = False
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                is_red = piece.isupper()
                kind = piece.upper()
                if kind == "K":
                    if is_red:
                        red_king = True
                    else:
                        black_king = True
                    continue
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(is_red, r):
                    value += 10
                score += value if is_red else -value
        if not red_king:
            score = -MATE_SCORE
        elif not black_king:
            score = MATE_SCORE
        return score if root_is_red else -score

    def minimax(self, depth, side_is_red, root_is_red):
        """Plain minimax over pseudo-legal moves; leaves are scored by evaluate()."""
        if depth == 0:
            return self.evaluate(root_is_red)
        moves = self._pseudo_moves(side_is_red)
        if not moves:
            return -MATE_SCORE if side_is_red == root_is_red else MATE_SCORE
        maximizing = side_is_red == root_is_red
        best = -INF if maximizing else INF
        for move in moves:
            captured = self._make(*move)
            try:
                score = self.minimax(depth - 1, not side_is_red, root_is_red)
            finally:
                self._unmake(*move, captured)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def suggest_move(self):
        """Tip for the side to move, computed with a depth-2 minimax search.
        Tips are only offered in the late-game phase (from move ENDGAME_TIP_THRESHOLD on).
        Returns ((move_text, score), message)."""
        if self.finished:
            return None, "对局已结束。"
        if len(self.moves) < ENDGAME_TIP_THRESHOLD:
            return None, f"提示功能仅在第{ENDGAME_TIP_THRESHOLD}手之后的残局阶段开放。"
        root = self.turn_is_red
        best_move, best_score = None, -INF
        for move in self.legal_moves(root):
            captured = self._make(*move)
            try:
                score = self.minimax(1, not root, root)
            finally:
                self._unmake(*move, captured)
            if score > best_score:
                best_move, best_score = move, score
        if best_move is None:
            return None, "当前没有可行走法。"
        return (self.format_move(*best_move), best_score), ""

    # ----- presentation -----
    @staticmethod
    def _cell_text(piece):
        return PIECE_NAMES[piece] if piece else "・"

    def render_board(self):
        style = self._display_style()
        grid = self.board.grid
        if style == "compact":
            lines = ["  " + " ".join(COL_LETTERS)]
            for r in range(ROWS):
                lines.append(f"{r} " + " ".join(grid[r][c] or "." for c in range(COLS)))
                if r == 4:
                    lines.append("  ===== 楚河 ===== 汉界 =====")
            return "\n".join(lines)

        pad = " " if style == "expanded" else ""
        river = RIVER_EXPANDED if style == "expanded" else RIVER_STANDARD
        lines = ["   " + "".join(f" {ch}{pad}" for ch in COL_LETTERS)]
        for r in range(ROWS):
            cells = "".join(f"{self._cell_text(grid[r][c])}{pad}" for c in range(COLS))
            lines.append(f"{r:>2} " + cells)
            if r == 4:
                lines.append(river)
        return "\n".join(lines)

    def status_line(self):
        side = "红方" if self.turn_is_red else "黑方"
        check = "【将军】" if (not self.finished and self.is_in_check(self.turn_is_red)) else ""
        return f"当前回合: {self.current_player.name}({side})  手数: {len(self.moves)} {check}"

    def help_text(self):
        return (
            "指令说明: 输入走法(如 b2e2, 列a-i 行0-9) | undo/撤销 悔棋(仅上一步) | "
            "hint/提示 残局提示 | giveup/认输 | help/帮助"
        )

    def handle_command(self, raw):
        if self.handle_common(raw):
            return
        if raw.lower() in ("hint", "提示"):
            result, message = self.suggest_move()
            if result is None:
                self.notice = message
            else:
                move_text, score = result
                self.notice = f"推荐走法: {move_text} (评估分 {score:+d})"
            return
        move = self.parse_move(raw)
        if move is None:
            self.notice = "输入格式错误：请使用如 b2e2 的走法(列a-i，行0-9)。"
            return
        if not self._is_valid_move(*move):
            self.notice = "该走法不合法。"
            return
        self.make_move(*move)
