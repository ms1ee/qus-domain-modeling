"""Chinese Chess (Xiangqi) battle engine on a 10x9 board."""

import re

from .base import BaseGame

ROWS, COLS = 10, 9
RED = "red"
BLACK = "black"
PIECE_CODES = "KAEHRCP"
COLUMN_LETTERS = "abcdefghi"
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SOLDIER_CROSSED_BONUS = 30
MATE_SCORE = 100000
TIP_PHASE_MOVES = 40
TIP_SEARCH_DEPTH = 2
SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}

_MOVE_RE = re.compile(r"\s*([a-iA-I])\s*(\d)\s*[-\s]?\s*([a-iA-I])\s*(\d)\s*")


def _color_of(piece):
    return RED if piece.isupper() else BLACK


def _opponent(color):
    return BLACK if color == RED else RED


def _in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


class XiangqiBoard:
    """10x9 grid. Row 0 is Black's back rank, row 9 is Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "RHEAKAEHR"
        for col, piece in enumerate(back):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return _in_bounds(row, col)

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise IndexError(f"Position out of board: ({row}, {col})")
        if piece is not None and (len(piece) != 1 or piece.upper() not in PIECE_CODES):
            raise ValueError(f"Invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None


class XiangqiGame(BaseGame):
    """Two-player xiangqi battle. Red (player1) moves first."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.turn = RED

    # ----- players / notation -----
    def _player_of(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self._player_of(self.turn)

    @staticmethod
    def _format_move(from_row, from_col, to_row, to_col):
        return f"{COLUMN_LETTERS[from_col]}{from_row}{COLUMN_LETTERS[to_col]}{to_row}"

    @staticmethod
    def _parse_move(text):
        match = _MOVE_RE.fullmatch(text or "")
        if not match:
            return None
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = int(match.group(4))
        return (from_row, from_col, to_row, to_col)

    # ----- movement rules -----
    def _count_between(self, from_row, from_col, to_row, to_col):
        """Count pieces strictly between two squares on the same rank or file."""
        dr = (to_row > from_row) - (to_row < from_row)
        dc = (to_col > from_col) - (to_col < from_col)
        r, c = from_row + dr, from_col + dc
        count = 0
        while (r, c) != (to_row, to_col):
            if self.board.grid[r][c] is not None:
                count += 1
            r += dr
            c += dc
        return count

    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement geometry only (no check detection)."""
        if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)) or (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        dr, dc = tr - fr, tc - fc
        kind = piece.upper()

        if kind == "K":
            return _in_palace(tr, tc, red) and abs(dr) + abs(dc) == 1
        if kind == "A":
            return _in_palace(tr, tc, red) and abs(dr) == 1 and abs(dc) == 1
        if kind == "E":
            if abs(dr) != 2 or abs(dc) != 2:
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (abs(dr), abs(dc)) not in ((2, 1), (1, 2)):
                return False
            if abs(dr) == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and abs(dc) == 1
        return False

    def _is_in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return True
        kr, kc = king
        enemy_king = self.board.find_king(_opponent(color))
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(enemy_king[0], kc, kr, kc) == 0:
                return True  # flying general
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and _color_of(piece) != color:
                    if self._pseudo_legal(r, c, kr, kc):
                        return True
        return False

    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _undo_move(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality: piece geometry plus not leaving own king in check."""
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        color = _color_of(self.board.grid[from_row][from_col])
        piece, captured = self._apply_move(from_row, from_col, to_row, to_col)
        try:
            return not self._is_in_check(color)
        finally:
            self._undo_move(from_row, from_col, to_row, to_col, piece, captured)

    def _generate_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or _color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- moves and results -----
    def make_move(self, from_row, from_col, to_row, to_col):
        player = self._player_of(self.turn)
        piece, captured = self._apply_move(from_row, from_col, to_row, to_col)
        text = self._format_move(from_row, from_col, to_row, to_col)
        move = self._register_move(player, text, {
            "from": (from_row, from_col),
            "to": (to_row, to_col),
            "piece": piece,
            "captured": captured,
        })
        self.turn = _opponent(self.turn)
        return move

    def _replay_move(self, player_id, text, timestamp):
        coords = self._parse_move(text)
        if coords is None:
            return False
        fr, fc, tr, tc = coords
        piece = self.board.grid[fr][fc]
        if piece is None or _color_of(piece) != self.turn or not self._is_valid_move(fr, fc, tr, tc):
            return False
        moved, captured = self._apply_move(fr, fc, tr, tc)
        self.moves.append({
            "index": len(self.moves) + 1,
            "player_id": player_id,
            "text": text,
            "timestamp": timestamp,
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": moved,
            "captured": captured,
        })
        self.turn = _opponent(self.turn)
        return True

    def _check_result(self, mover):
        """True if the side to move (opponent of mover) has lost."""
        opp = _opponent(mover)
        if self.board.find_king(opp) is None:
            return True
        return not self._generate_moves(opp)

    # ----- evaluation and tips (minimax; tips only in late game) -----
    def _evaluate(self):
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES[piece.upper()]
                if piece == "P" and r <= 4:
                    value += SOLDIER_CROSSED_BONUS
                elif piece == "p" and r >= 5:
                    value += SOLDIER_CROSSED_BONUS
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, depth, side):
        """Score from Red's perspective."""
        if depth == 0:
            return self._evaluate()
        moves = self._generate_moves(side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        best = None
        for fr, fc, tr, tc in moves:
            piece, captured = self._apply_move(fr, fc, tr, tc)
            score = self._minimax(depth - 1, _opponent(side))
            self._undo_move(fr, fc, tr, tc, piece, captured)
            if best is None or (side == RED and score > best) or (side == BLACK and score < best):
                best = score
        return best

    def get_tip(self):
        """Suggest a move via minimax. Only available in the late-game phase."""
        if len(self.moves) < TIP_PHASE_MOVES:
            return None
        maximizing = self.turn == RED
        best_move, best_score = None, None
        for fr, fc, tr, tc in self._generate_moves(self.turn):
            piece, captured = self._apply_move(fr, fc, tr, tc)
            score = self._minimax(TIP_SEARCH_DEPTH - 1, _opponent(self.turn))
            self._undo_move(fr, fc, tr, tc, piece, captured)
            if best_move is None or (maximizing and score > best_score) or (
                    not maximizing and score < best_score):
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return self._format_move(*best_move), best_score

    # ----- rendering -----
    def render_board(self, style=None):
        style = style or self.get_board_style()
        sep = SEPARATORS.get(style, SEPARATORS["standard"])
        blank_lines = style == "expanded"
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            if r == 5:
                lines.append("   ~~~~~~ 楚 河 ~~~~~~ 汉 界 ~~~~~~")
            if blank_lines and r > 0:
                lines.append("")
            cells = sep.join(self.board.grid[r][c] or "." for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
        return "\n".join(lines)

    # ----- interactive loop -----
    def _run(self, input_func, output_func):
        output_func("中国象棋对局开始：红方先手。走子格式如 b2b4（列 a-i，行 0-9，行 0 为黑方底线）。"
                    "命令：提示(tip)、认输(forfeit)、退出(exit)。")
        while not self.finished:
            output_func(self.render_board())
            player = self.current_player()
            side = "红方" if self.turn == RED else "黑方"
            if self._is_in_check(self.turn):
                output_func("警告：你被将军！")
            text = input_func(f"[{player.name}·{side}] 请输入走法: ").strip()
            command = text.lower()

            if command in ("exit", "退出"):
                self.suspend()
                output_func("对局已保存并挂起。")
                return "suspended"
            if command in ("forfeit", "认输"):
                self._log("forfeit", player.name)
                self._finish(self._player_of(_opponent(self.turn)))
                output_func(f"{player.name} 认输。")
                return "finished"
            if command in ("tip", "提示"):
                if len(self.moves) < TIP_PHASE_MOVES:
                    output_func(f"提示功能仅在残局阶段（第 {TIP_PHASE_MOVES} 手及以后）开放。")
                else:
                    tip = self.get_tip()
                    if tip is None:
                        output_func("暂无可用提示。")
                    else:
                        output_func(f"建议走法：{tip[0]}（评估值 {tip[1]:+d}，红方视角）")
                continue

            coords = self._parse_move(text)
            if coords is None:
                output_func("走法格式无效，请输入如 b2b4 的格式。")
                continue
            fr, fc, tr, tc = coords
            piece = self.board.grid[fr][fc]
            if piece is None or _color_of(piece) != self.turn:
                output_func("请选择己方棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                output_func("该走法不合规（违反走子规则或使己方被将军）。")
                continue

            mover = self.turn
            self.make_move(fr, fc, tr, tc)
            if self._check_result(mover):
                self._finish(self._player_of(mover))
                output_func(self.render_board())
                output_func(f"{self._player_of(mover).name} 获胜！")
                return "finished"
        return "finished"
