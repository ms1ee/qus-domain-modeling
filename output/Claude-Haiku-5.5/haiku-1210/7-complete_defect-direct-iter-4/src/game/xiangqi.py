"""Chinese chess (xiangqi) battle module."""
import re

from game.base_game import BaseBoardGame, MoveResult

ROWS, COLS = 10, 9
FILES = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "R": 900, "C": 450, "H": 420, "A": 200, "E": 200, "P": 100}
MATE_SCORE = 100000
ENDGAME_PIECE_LIMIT = 10
TIP_DEPTH = 2
_MOVE_PATTERN = re.compile(r"([a-i])(\d)([a-i])(\d)")


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _format_move(fr, fc, tr, tc):
    return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.reset()

    def reset(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return _in_bounds(row, col)

    def get(self, row, col):
        return self.grid[row][col] if _in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"无效棋子代码: {piece!r}")
        self.grid[row][col] = piece

    def find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def count_non_king_pieces(self):
        return sum(
            1
            for r in range(ROWS)
            for c in range(COLS)
            if self.grid[r][c] is not None and self.grid[r][c].upper() != "K"
        )

    def pieces_of_side(self, red):
        return [
            (r, c, self.grid[r][c])
            for r in range(ROWS)
            for c in range(COLS)
            if self.grid[r][c] is not None and self.grid[r][c].isupper() == red
        ]

    def _count_between(self, fr, fc, tr, tc):
        """Pieces strictly between two aligned squares; -1 if not aligned."""
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if self.grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if self.grid[r][fc] is not None)
        return -1

    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return (7 <= row <= 9) if red else (0 <= row <= 2)

    def _piece_move_ok(self, piece, fr, fc, tr, tc):
        """Movement rule for one piece, ignoring whether own king is left in check."""
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        target = self.grid[tr][tc]
        if target is not None and target.isupper() == piece.isupper():
            return False
        red = piece.isupper()
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
                return False
            return self.grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return self.grid[leg[0]][leg[1]] is None
        if kind in ("R", "C"):
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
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

    def pseudo_move_ok(self, fr, fc, tr, tc):
        if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        piece = self.grid[fr][fc]
        if piece is None:
            return False
        return self._piece_move_ok(piece, fr, fc, tr, tc)

    def make(self, fr, fc, tr, tc):
        captured = self.grid[tr][tc]
        self.grid[tr][tc] = self.grid[fr][fc]
        self.grid[fr][fc] = None
        return captured

    def unmake(self, fr, fc, tr, tc, captured):
        self.grid[fr][fc] = self.grid[tr][tc]
        self.grid[tr][tc] = captured

    def in_check(self, red):
        king = self.find_king(red)
        if king is None:
            return True
        kr, kc = king
        enemy_king = self.find_king(not red)
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(enemy_king[0], kc, kr, kc) == 0:
                return True  # flying generals
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is not None and piece.isupper() != red:
                    if self._piece_move_ok(piece, r, c, kr, kc):
                        return True
        return False

    def is_legal_move(self, fr, fc, tr, tc):
        if not self.pseudo_move_ok(fr, fc, tr, tc):
            return False
        piece = self.grid[fr][fc]
        captured = self.make(fr, fc, tr, tc)
        illegal = self.in_check(piece.isupper())
        self.unmake(fr, fc, tr, tc, captured)
        return not illegal

    def legal_moves(self, red):
        moves = []
        for r, c, _ in self.pieces_of_side(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self.is_legal_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def has_legal_move(self, red):
        for r, c, _ in self.pieces_of_side(red):
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self.is_legal_move(r, c, tr, tc):
                        return True
        return False

    def evaluate(self):
        """Material evaluation from Red's perspective (positive favours Red)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                value = PIECE_VALUES.get(piece.upper(), 0)
                if piece.upper() == "P":
                    crossed = r <= 4 if piece.isupper() else r >= 5
                    if crossed:
                        value += 40
                score += value if piece.isupper() else -value
        return score

    def render(self, style="standard"):
        if style == "compact":
            sep = ""
        elif style == "expanded":
            sep = "  "
        else:
            sep = " "
        lines = ["    " + sep.join(FILES)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("·")
                elif style == "compact":
                    cells.append(piece)
                else:
                    cells.append(PIECE_NAMES[piece])
            lines.append(f"{r:>2}  " + sep.join(cells))
            if r == 4:
                lines.append("    " + "楚 河".center(len(FILES) * 2) + "    汉 界")
        return "\n".join(lines)


class XiangqiGame(BaseBoardGame):
    game_type = "xiangqi"
    game_name = "中国象棋"
    coordinate_hint = (
        "走法格式：起点列+行 + 终点列+行，例如 b2e2（列 a-i，行 0-9；行 0 为黑方底线，行 9 为红方底线）。"
        "红方先手。"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _reset_board(self):
        self.board.reset()

    def side_is_red(self):
        return len(self.move_records) % 2 == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        piece = self.board.get(from_row, from_col)
        if piece is None:
            return False
        if piece.isupper() != self.side_is_red():
            return False
        return self.board.is_legal_move(from_row, from_col, to_row, to_col)

    @staticmethod
    def _parse_move(text):
        cleaned = re.sub(r"[\s\-]", "", text.lower())
        match = _MOVE_PATTERN.fullmatch(cleaned)
        if not match:
            return None
        fc = FILES.index(match.group(1))
        fr = int(match.group(2))
        tc = FILES.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _try_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return MoveResult(
                False,
                "走法格式错误，请使用如 b2e2 的格式（列 a-i，行 0-9）。",
                None,
                None,
            )
        fr, fc, tr, tc = parsed
        piece = self.board.get(fr, fc)
        if piece is None:
            return MoveResult(False, "起点没有棋子。", None, None)
        if piece.isupper() != self.side_is_red():
            return MoveResult(False, "这是对方的棋子，请选择己方棋子。", None, None)
        if not self._is_valid_move(fr, fc, tr, tc):
            return MoveResult(False, "不符合该棋子的走法规则，或会导致己方被将军。", None, None)
        mover = self.current_player()
        self.board.make(fr, fc, tr, tc)
        move_text = _format_move(fr, fc, tr, tc)
        notes = []
        opponent_red = not self.side_is_red()
        if self.board.in_check(opponent_red):
            notes.append("将军！")
        if not self.board.has_legal_move(opponent_red):
            return MoveResult(True, f"{mover.name} 将死对方，获得胜利！", move_text, "win")
        return MoveResult(True, "\n".join(notes) if notes else "走棋成功。", move_text, None)

    def _replay_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        if self.board.get(fr, fc) is None:
            return False
        self.board.make(fr, fc, tr, tc)
        return True

    # ------------------------------------------------------ minimax tips
    def _minimax(self, depth, red_to_move, alpha, beta):
        """Alpha-beta search; scores are from Red's perspective."""
        if depth == 0:
            return self.board.evaluate()
        moves = self.board.legal_moves(red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        if red_to_move:
            value = -float("inf")
            for fr, fc, tr, tc in moves:
                captured = self.board.make(fr, fc, tr, tc)
                value = max(value, self._minimax(depth - 1, False, alpha, beta))
                self.board.unmake(fr, fc, tr, tc, captured)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = float("inf")
        for fr, fc, tr, tc in moves:
            captured = self.board.make(fr, fc, tr, tc)
            value = min(value, self._minimax(depth - 1, True, alpha, beta))
            self.board.unmake(fr, fc, tr, tc, captured)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def suggest_move(self, depth=TIP_DEPTH):
        """Return (move_text, score) for the side to move, or None if no legal move."""
        red = self.side_is_red()
        moves = self.board.legal_moves(red)
        if not moves:
            return None
        best_move = None
        best_score = -float("inf") if red else float("inf")
        for fr, fc, tr, tc in moves:
            captured = self.board.make(fr, fc, tr, tc)
            score = self._minimax(depth - 1, not red, -float("inf"), float("inf"))
            self.board.unmake(fr, fc, tr, tc, captured)
            if (red and score > best_score) or ((not red) and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        return _format_move(*best_move), best_score

    def show_tip(self):
        remaining = self.board.count_non_king_pieces()
        if remaining > ENDGAME_PIECE_LIMIT:
            print(
                f"提示仅在残局阶段提供（非帅/将棋子不超过 {ENDGAME_PIECE_LIMIT} 枚，当前 {remaining} 枚）。"
            )
            return
        suggestion = self.suggest_move()
        if suggestion is None:
            print("当前无可用走法。")
            return
        move_text, score = suggestion
        print(f"提示（极小化极大搜索，深度 {TIP_DEPTH}）：建议走 {move_text}，局面评分 {score:+.0f}")

    # ----------------------------------------------------------- render
    def render(self):
        style = self.display_style()
        print()
        print(
            f"中国象棋  红方：{self.player1.name}  黑方：{self.player2.name}  "
            f"第 {len(self.move_records) + 1} 手"
        )
        print(self.board.render(style))
        if self.move_records:
            print(f"上一手：{self.move_records[-1][0]}")
        if not self.finished:
            side = "红方" if self.side_is_red() else "黑方"
            print(f"轮到：{self.current_player().name}（{side}）")
